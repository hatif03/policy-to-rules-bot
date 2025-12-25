"""
SAML 2.0 authentication provider.

Provides:
- SAML metadata parsing
- SP metadata generation
- Assertion parsing and validation
- Single Sign-On (SSO) flow
- Single Logout (SLO) support
"""

import base64
import secrets
import uuid
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Optional
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

from config import get_logger, settings

logger = get_logger(__name__)

# SAML Namespaces
SAML_NS = {
    "saml": "urn:oasis:names:tc:SAML:2.0:assertion",
    "samlp": "urn:oasis:names:tc:SAML:2.0:protocol",
    "md": "urn:oasis:names:tc:SAML:2.0:metadata",
    "ds": "http://www.w3.org/2000/09/xmldsig#",
}


@dataclass
class SAMLIdentityProvider:
    """SAML Identity Provider configuration."""
    
    entity_id: str
    sso_url: str
    slo_url: Optional[str] = None
    certificate: Optional[str] = None
    name_id_format: str = "urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress"
    
    @classmethod
    def from_metadata(cls, metadata_xml: str) -> "SAMLIdentityProvider":
        """Parse IDP configuration from metadata XML."""
        root = ET.fromstring(metadata_xml)
        
        entity_id = root.attrib.get("entityID", "")
        
        # Find SSO URL
        sso_url = ""
        for sso in root.findall(".//md:SingleSignOnService", SAML_NS):
            binding = sso.attrib.get("Binding", "")
            if "HTTP-Redirect" in binding:
                sso_url = sso.attrib.get("Location", "")
                break
        
        # Find SLO URL
        slo_url = None
        for slo in root.findall(".//md:SingleLogoutService", SAML_NS):
            binding = slo.attrib.get("Binding", "")
            if "HTTP-Redirect" in binding:
                slo_url = slo.attrib.get("Location", "")
                break
        
        # Find certificate
        certificate = None
        for cert in root.findall(".//ds:X509Certificate", SAML_NS):
            certificate = cert.text
            break
        
        # Find NameIDFormat
        name_id_format = "urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress"
        for fmt in root.findall(".//md:NameIDFormat", SAML_NS):
            if fmt.text:
                name_id_format = fmt.text
                break
        
        return cls(
            entity_id=entity_id,
            sso_url=sso_url,
            slo_url=slo_url,
            certificate=certificate,
            name_id_format=name_id_format,
        )


@dataclass
class SAMLAssertion:
    """Parsed SAML assertion."""
    
    subject: str  # NameID value
    issuer: str
    audience: str
    session_index: Optional[str] = None
    not_before: Optional[datetime] = None
    not_on_or_after: Optional[datetime] = None
    authn_instant: Optional[datetime] = None
    attributes: dict[str, list[str]] = field(default_factory=dict)
    
    @property
    def is_valid_time(self) -> bool:
        """Check if assertion is valid based on time constraints."""
        now = datetime.utcnow()
        
        if self.not_before and now < self.not_before:
            return False
        
        if self.not_on_or_after and now >= self.not_on_or_after:
            return False
        
        return True
    
    def get_attribute(self, name: str, default: Any = None) -> Any:
        """Get a single-valued attribute."""
        values = self.attributes.get(name, [])
        return values[0] if values else default
    
    def get_email(self) -> Optional[str]:
        """Get email from assertion."""
        # Common attribute names for email
        for attr_name in [
            "email",
            "Email",
            "mail",
            "Mail",
            "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress",
            "urn:oid:0.9.2342.19200300.100.1.3",
        ]:
            email = self.get_attribute(attr_name)
            if email:
                return email
        
        # Fall back to NameID if it looks like an email
        if "@" in self.subject:
            return self.subject
        
        return None
    
    def get_name(self) -> Optional[str]:
        """Get display name from assertion."""
        for attr_name in [
            "displayName",
            "name",
            "cn",
            "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name",
            "urn:oid:2.16.840.1.113730.3.1.241",
        ]:
            name = self.get_attribute(attr_name)
            if name:
                return name
        
        # Try to build from givenName + surname
        given = self.get_attribute("givenName") or self.get_attribute("firstName")
        surname = self.get_attribute("surname") or self.get_attribute("lastName")
        if given and surname:
            return f"{given} {surname}"
        
        return None
    
    def get_roles(self) -> list[str]:
        """Get roles from assertion."""
        for attr_name in [
            "roles",
            "role",
            "groups",
            "group",
            "memberOf",
            "http://schemas.microsoft.com/ws/2008/06/identity/claims/role",
        ]:
            roles = self.attributes.get(attr_name, [])
            if roles:
                return roles
        return []
    
    @classmethod
    def from_xml(cls, assertion_xml: str, expected_audience: str) -> "SAMLAssertion":
        """Parse assertion from XML."""
        root = ET.fromstring(assertion_xml)
        
        # Get issuer
        issuer_elem = root.find("saml:Issuer", SAML_NS)
        issuer = issuer_elem.text if issuer_elem is not None and issuer_elem.text else ""
        
        # Get subject/NameID
        subject_elem = root.find(".//saml:Subject/saml:NameID", SAML_NS)
        subject = subject_elem.text if subject_elem is not None and subject_elem.text else ""
        
        # Get conditions
        conditions = root.find("saml:Conditions", SAML_NS)
        not_before = None
        not_on_or_after = None
        
        if conditions is not None:
            nb = conditions.attrib.get("NotBefore")
            if nb:
                not_before = datetime.fromisoformat(nb.replace("Z", "+00:00")).replace(tzinfo=None)
            
            noa = conditions.attrib.get("NotOnOrAfter")
            if noa:
                not_on_or_after = datetime.fromisoformat(noa.replace("Z", "+00:00")).replace(tzinfo=None)
        
        # Get audience
        audience_elem = root.find(".//saml:Conditions/saml:AudienceRestriction/saml:Audience", SAML_NS)
        audience = audience_elem.text if audience_elem is not None and audience_elem.text else ""
        
        # Get session index
        authn_stmt = root.find("saml:AuthnStatement", SAML_NS)
        session_index = None
        authn_instant = None
        if authn_stmt is not None:
            session_index = authn_stmt.attrib.get("SessionIndex")
            ai = authn_stmt.attrib.get("AuthnInstant")
            if ai:
                authn_instant = datetime.fromisoformat(ai.replace("Z", "+00:00")).replace(tzinfo=None)
        
        # Get attributes
        attributes: dict[str, list[str]] = {}
        for attr in root.findall(".//saml:Attribute", SAML_NS):
            attr_name = attr.attrib.get("Name", "")
            values = []
            for value in attr.findall("saml:AttributeValue", SAML_NS):
                if value.text:
                    values.append(value.text)
            if attr_name and values:
                attributes[attr_name] = values
        
        return cls(
            subject=subject,
            issuer=issuer,
            audience=audience,
            session_index=session_index,
            not_before=not_before,
            not_on_or_after=not_on_or_after,
            authn_instant=authn_instant,
            attributes=attributes,
        )


class SAMLProvider:
    """
    SAML 2.0 Service Provider implementation.
    
    Supports:
    - SP-initiated SSO with HTTP-Redirect binding
    - Assertion parsing and validation
    - Attribute extraction
    - Single Logout (SLO)
    """
    
    def __init__(
        self,
        sp_entity_id: Optional[str] = None,
        sp_acs_url: Optional[str] = None,
        sp_slo_url: Optional[str] = None,
        idp_metadata_url: Optional[str] = None,
    ):
        """
        Initialize SAML provider.
        
        Args:
            sp_entity_id: Service Provider entity ID
            sp_acs_url: Assertion Consumer Service URL
            sp_slo_url: Single Logout URL
            idp_metadata_url: IDP metadata URL
        """
        self.sp_entity_id = sp_entity_id or settings.saml_sp_entity_id
        self.sp_acs_url = sp_acs_url or settings.saml_acs_url
        self.sp_slo_url = sp_slo_url
        self.idp_metadata_url = idp_metadata_url or settings.saml_idp_metadata_url
        
        self._idp: Optional[SAMLIdentityProvider] = None
        self._pending_requests: dict[str, dict[str, Any]] = {}
        
        logger.info(
            "SAML provider initialized",
            sp_entity_id=self.sp_entity_id,
            idp_metadata_url=self.idp_metadata_url,
        )
    
    async def load_idp_metadata(self) -> SAMLIdentityProvider:
        """
        Load IDP metadata from URL.
        
        Returns:
            SAMLIdentityProvider configuration
        """
        if self._idp:
            return self._idp
        
        if not self.idp_metadata_url:
            raise ValueError("IDP metadata URL not configured")
        
        import httpx
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(self.idp_metadata_url, timeout=10.0)
                response.raise_for_status()
                metadata_xml = response.text
                
                self._idp = SAMLIdentityProvider.from_metadata(metadata_xml)
                logger.info(
                    "IDP metadata loaded",
                    entity_id=self._idp.entity_id,
                    sso_url=self._idp.sso_url,
                )
                return self._idp
                
            except Exception as e:
                logger.error("Failed to load IDP metadata", error=str(e))
                raise RuntimeError(f"Failed to load IDP metadata: {e}") from e
    
    def set_idp(self, idp: SAMLIdentityProvider) -> None:
        """Manually set IDP configuration."""
        self._idp = idp
    
    def _create_authn_request(
        self,
        request_id: str,
        destination: str,
        issue_instant: str,
    ) -> str:
        """Create SAML AuthnRequest XML."""
        namespaces = 'xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol" xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion"'
        
        request = f'''<samlp:AuthnRequest {namespaces}
            ID="{request_id}"
            Version="2.0"
            IssueInstant="{issue_instant}"
            Destination="{destination}"
            AssertionConsumerServiceURL="{self.sp_acs_url}"
            ProtocolBinding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST">
            <saml:Issuer>{self.sp_entity_id}</saml:Issuer>
            <samlp:NameIDPolicy Format="urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress" AllowCreate="true"/>
        </samlp:AuthnRequest>'''
        
        return request
    
    def _deflate_and_encode(self, data: str) -> str:
        """Deflate and base64 encode data for HTTP-Redirect binding."""
        # Deflate (zlib without header)
        compressed = zlib.compress(data.encode())[2:-4]
        # Base64 encode
        encoded = base64.b64encode(compressed).decode()
        return encoded
    
    def _decode_and_inflate(self, data: str) -> str:
        """Base64 decode and inflate data."""
        decoded = base64.b64decode(data)
        # Inflate
        decompressed = zlib.decompress(decoded, -15)
        return decompressed.decode()
    
    async def get_login_url(
        self,
        relay_state: Optional[str] = None,
    ) -> tuple[str, str]:
        """
        Generate SSO login URL.
        
        Args:
            relay_state: State to preserve across SSO
            
        Returns:
            Tuple of (login_url, request_id)
        """
        idp = await self.load_idp_metadata()
        
        # Generate request ID
        request_id = f"_{uuid.uuid4().hex}"
        issue_instant = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        
        # Create AuthnRequest
        authn_request = self._create_authn_request(
            request_id=request_id,
            destination=idp.sso_url,
            issue_instant=issue_instant,
        )
        
        # Encode for HTTP-Redirect
        encoded_request = self._deflate_and_encode(authn_request)
        
        # Build URL
        params: dict[str, str] = {"SAMLRequest": encoded_request}
        
        if relay_state:
            params["RelayState"] = relay_state
        
        # Store pending request for validation
        self._pending_requests[request_id] = {
            "created_at": datetime.utcnow().isoformat(),
            "relay_state": relay_state,
        }
        
        login_url = f"{idp.sso_url}?{urlencode(params)}"
        
        logger.debug(
            "SAML login URL generated",
            request_id=request_id,
        )
        
        return login_url, request_id
    
    def parse_response(self, saml_response: str) -> SAMLAssertion:
        """
        Parse and validate SAML response.
        
        Args:
            saml_response: Base64-encoded SAML response
            
        Returns:
            Parsed SAMLAssertion
        """
        # Decode response
        decoded = base64.b64decode(saml_response).decode()
        
        # Parse XML
        root = ET.fromstring(decoded)
        
        # Check status
        status_code = root.find(".//samlp:StatusCode", SAML_NS)
        if status_code is not None:
            status_value = status_code.attrib.get("Value", "")
            if "Success" not in status_value:
                raise ValueError(f"SAML response status: {status_value}")
        
        # Find assertion
        assertion_elem = root.find("saml:Assertion", SAML_NS)
        if assertion_elem is None:
            # Try without namespace
            assertion_elem = root.find(".//Assertion")
        
        if assertion_elem is None:
            raise ValueError("No assertion found in SAML response")
        
        # Convert assertion element back to string for parsing
        assertion_xml = ET.tostring(assertion_elem, encoding="unicode")
        
        # Parse assertion
        assertion = SAMLAssertion.from_xml(assertion_xml, self.sp_entity_id)
        
        # Validate time constraints
        if not assertion.is_valid_time:
            raise ValueError("Assertion time constraints not satisfied")
        
        # Validate audience
        if assertion.audience and assertion.audience != self.sp_entity_id:
            raise ValueError(f"Invalid audience: {assertion.audience}")
        
        logger.info(
            "SAML assertion parsed",
            subject=assertion.subject[:8] + "..." if assertion.subject else None,
            issuer=assertion.issuer,
        )
        
        return assertion
    
    def _create_logout_request(
        self,
        request_id: str,
        destination: str,
        issue_instant: str,
        name_id: str,
        session_index: Optional[str] = None,
    ) -> str:
        """Create SAML LogoutRequest XML."""
        namespaces = 'xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol" xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion"'
        
        session_index_elem = ""
        if session_index:
            session_index_elem = f'<samlp:SessionIndex>{session_index}</samlp:SessionIndex>'
        
        request = f'''<samlp:LogoutRequest {namespaces}
            ID="{request_id}"
            Version="2.0"
            IssueInstant="{issue_instant}"
            Destination="{destination}">
            <saml:Issuer>{self.sp_entity_id}</saml:Issuer>
            <saml:NameID Format="urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress">{name_id}</saml:NameID>
            {session_index_elem}
        </samlp:LogoutRequest>'''
        
        return request
    
    async def get_logout_url(
        self,
        name_id: str,
        session_index: Optional[str] = None,
        relay_state: Optional[str] = None,
    ) -> Optional[str]:
        """
        Generate SLO logout URL.
        
        Args:
            name_id: User's NameID from assertion
            session_index: Session index from assertion
            relay_state: State to preserve across SLO
            
        Returns:
            Logout URL or None if SLO not supported
        """
        idp = await self.load_idp_metadata()
        
        if not idp.slo_url:
            return None
        
        # Generate request ID
        request_id = f"_{uuid.uuid4().hex}"
        issue_instant = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        
        # Create LogoutRequest
        logout_request = self._create_logout_request(
            request_id=request_id,
            destination=idp.slo_url,
            issue_instant=issue_instant,
            name_id=name_id,
            session_index=session_index,
        )
        
        # Encode for HTTP-Redirect
        encoded_request = self._deflate_and_encode(logout_request)
        
        # Build URL
        params: dict[str, str] = {"SAMLRequest": encoded_request}
        
        if relay_state:
            params["RelayState"] = relay_state
        
        logout_url = f"{idp.slo_url}?{urlencode(params)}"
        
        logger.debug(
            "SAML logout URL generated",
            request_id=request_id,
        )
        
        return logout_url
    
    def generate_sp_metadata(self) -> str:
        """
        Generate SP metadata XML.
        
        Returns:
            SP metadata XML string
        """
        metadata = f'''<?xml version="1.0" encoding="UTF-8"?>
<md:EntityDescriptor xmlns:md="urn:oasis:names:tc:SAML:2.0:metadata"
    entityID="{self.sp_entity_id}">
    <md:SPSSODescriptor AuthnRequestsSigned="false" WantAssertionsSigned="true"
        protocolSupportEnumeration="urn:oasis:names:tc:SAML:2.0:protocol">
        <md:NameIDFormat>urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress</md:NameIDFormat>
        <md:AssertionConsumerService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST"
            Location="{self.sp_acs_url}" index="0" isDefault="true"/>
    </md:SPSSODescriptor>
</md:EntityDescriptor>'''
        
        return metadata
    
    def cleanup_expired_requests(self, max_age_minutes: int = 10) -> int:
        """
        Clean up expired pending requests.
        
        Args:
            max_age_minutes: Maximum age for pending requests
            
        Returns:
            Number of cleaned up requests
        """
        cutoff = datetime.utcnow() - timedelta(minutes=max_age_minutes)
        expired = []
        
        for request_id, data in self._pending_requests.items():
            created_at = datetime.fromisoformat(data["created_at"])
            if created_at < cutoff:
                expired.append(request_id)
        
        for request_id in expired:
            del self._pending_requests[request_id]
        
        if expired:
            logger.debug("Cleaned up expired SAML requests", count=len(expired))
        
        return len(expired)


# Global SAML provider instance
_saml_provider: Optional[SAMLProvider] = None


def get_saml_provider() -> SAMLProvider:
    """Get or create the global SAML provider instance."""
    global _saml_provider
    
    if _saml_provider is None:
        _saml_provider = SAMLProvider()
    
    return _saml_provider


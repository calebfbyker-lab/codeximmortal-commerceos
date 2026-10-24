import os
from functools import lru_cache
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

bearer = HTTPBearer(auto_error=False)

@lru_cache(maxsize=4)
def client(url):
    return jwt.PyJWKClient(url, cache_keys=True)

def customer(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    """Fail-closed customer identity: mirrors the commerceos owner auth design
    but on a separate dedicated customer OIDC application. Returns the verified
    subject; account mapping happens server-side via accounts.external_subject."""
    issuer, audience, url = (os.getenv(k, '') for k in
        ('CUSTOMER_OIDC_ISSUER', 'CUSTOMER_OIDC_AUDIENCE', 'CUSTOMER_OIDC_JWKS_URL'))
    if not all((issuer, audience, url)) or not url.startswith('https://'):
        raise HTTPException(503, 'customer identity not configured')
    if credentials is None:
        raise HTTPException(401, 'authentication required')
    try:
        key = client(url).get_signing_key_from_jwt(credentials.credentials)
        claims = jwt.decode(credentials.credentials, key.key, algorithms=['RS256'],
                            audience=audience, issuer=issuer,
                            options={'require': ['exp', 'iat', 'sub', 'iss', 'aud']})
    except Exception:
        raise HTTPException(401, 'invalid or expired token')
    return claims['sub']

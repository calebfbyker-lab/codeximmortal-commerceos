import os
from functools import lru_cache
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

bearer = HTTPBearer(auto_error=False)

@lru_cache(maxsize=4)
def client(url):
    return jwt.PyJWKClient(url, cache_keys=True)

def owner(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    issuer, audience, subject, url = (os.getenv(k, '') for k in ('OIDC_ISSUER','OIDC_AUDIENCE','OWNER_SUBJECT','OIDC_JWKS_URL'))
    if not all((issuer,audience,subject,url)) or subject == 'CONFIGURE-VERIFIED-SUBJECT' or not url.startswith('https://'):
        raise HTTPException(503, 'owner identity not configured')
    if credentials is None:
        raise HTTPException(401, 'authentication required')
    try:
        key = client(url).get_signing_key_from_jwt(credentials.credentials)
        claims = jwt.decode(credentials.credentials, key.key, algorithms=['RS256'], audience=audience, issuer=issuer, options={'require':['exp','iat','sub','iss','aud']})
    except Exception:
        raise HTTPException(401, 'invalid or expired token')
    if claims['sub'] != subject:
        raise HTTPException(403, 'owner only')
    return subject

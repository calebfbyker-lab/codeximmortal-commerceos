import os
from unittest.mock import patch
from fastapi.testclient import TestClient
from commerceos.api import app
from commerceos.auth import owner
import pytest

client=TestClient(app)
def test_unconfigured_fails_closed():
    with patch.dict(os.environ,{},clear=True):
        assert client.get('/api/admin/state').status_code==503
        assert client.post('/api/admin/freeze',json={'frozen':True}).status_code==503

def test_missing_token():
    with patch.dict(os.environ,{'OIDC_ISSUER':'https://example.com/','OIDC_AUDIENCE':'api','OWNER_SUBJECT':'owner','OIDC_JWKS_URL':'https://example.com/jwks'}):
        assert client.get('/api/admin/state').status_code==401

def test_wrong_owner():
    with patch.dict(os.environ,{'OIDC_ISSUER':'https://example.com/','OIDC_AUDIENCE':'api','OWNER_SUBJECT':'owner','OIDC_JWKS_URL':'https://example.com/jwks'}):
        with patch('commerceos.auth.client') as jwks, patch('commerceos.auth.jwt.decode',return_value={'sub':'intruder'}):
            jwks.return_value.get_signing_key_from_jwt.return_value.key='mock'
            assert client.get('/api/admin/state',headers={'Authorization':'Bearer mock'}).status_code==403

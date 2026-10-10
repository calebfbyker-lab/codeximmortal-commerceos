import os,time
from types import SimpleNamespace
from unittest.mock import patch
import pytest,jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from commerceos.api import app
from commerceos.auth import database,SESSION,verify_google,settings
from commerceos.auth_core import AuthError

@pytest.fixture
def client(tmp_path):
    config={'GOOGLE_CLIENT_ID':'client','GOOGLE_CLIENT_SECRET':'synthetic-only','GOOGLE_REDIRECT_URI':'https://owner.example/auth/google/callback','PUBLIC_ORIGIN':'https://owner.example','OWNER_GOOGLE_SUB':'owner','COMMERCEOS_DB':str(tmp_path/'auth.db')}
    with patch.dict(os.environ,config):
        with TestClient(app,base_url='https://owner.example') as c:yield c

def test_unconfigured_fails_closed(client):
    with patch.dict(os.environ,{'OWNER_GOOGLE_SUB':''}):
        assert client.get('/api/admin/state').status_code==503
        assert client.post('/api/admin/freeze',json={'frozen':True}).status_code==503

def test_missing_session(client):assert client.get('/api/admin/state').status_code==401

def test_wrong_owner(client):
    sid,_=database().issue_session('intruder');client.cookies.set(SESSION,sid)
    assert client.get('/api/admin/state').status_code==401

def test_logout_default_redirect_handling(client):
    sid,csrf=database().issue_session('owner');client.cookies.set(SESSION,sid)
    response=client.post('/auth/logout',headers={'Origin':'https://owner.example','X-CSRF-Token':csrf})
    assert response.status_code==204 and not response.content and not response.history
    assert client.get('/api/admin/state').status_code==401

def test_invalid_logout_preserves_session(client):
    sid,_=database().issue_session('owner');client.cookies.set(SESSION,sid)
    assert client.post('/auth/logout').status_code==403
    assert client.get('/auth/me').status_code==200

def test_governance_compatibility(client):
    sid,csrf=database().issue_session('owner');client.cookies.set(SESSION,sid)
    h={'Origin':'https://owner.example','X-CSRF-Token':csrf,'X-Idempotency-Key':'same'}
    first=client.post('/api/admin/proposals',json={'kind':'payout'},headers=h)
    assert first.status_code==200
    assert client.post('/api/admin/proposals',json={'kind':'payout'},headers=h).json()==first.json()
    assert client.post('/api/admin/proposals',json={'kind':'payout','amount_minor':1},headers=h).status_code==409
    decision=client.post('/api/admin/proposals/'+str(first.json()['id'])+'/decision',json={'approved':True},headers=h)
    assert decision.status_code==200 and decision.json()['executed'] is False

def test_store_pagination(client):
    from commerceos.store import Store
    db=Store(os.environ['COMMERCEOS_DB']);db.freeze('owner',True);db.freeze('owner',False)
    assert len(db.records_page('audit',limit=1,offset=1))==1
    with pytest.raises(ValueError):db.records_page('state')
    with pytest.raises(ValueError):db.records_page('audit',limit=0)

@pytest.fixture
def signing_key():return rsa.generate_private_key(public_exponent=65537,key_size=2048)

def token(key,**changes):
    now=int(time.time());claims={'iss':'https://accounts.google.com','aud':'client','sub':'owner','exp':now+300,'iat':now,'nonce':'nonce',**changes}
    return jwt.encode(claims,key,algorithm='RS256',headers={'kid':'local-fixture'})

@pytest.mark.parametrize('changes',[{'aud':'wrong'},{'iss':'https://evil.example'},{'nonce':'wrong'},{'exp':1}])
def test_signed_bad_claims(client,signing_key,changes):
    verifier=SimpleNamespace(get_signing_key_from_jwt=lambda raw:SimpleNamespace(key=signing_key.public_key()))
    with patch('commerceos.auth.keys',return_value=verifier),pytest.raises((jwt.InvalidTokenError,AuthError)):
        verify_google(token(signing_key,**changes),settings(),'nonce')

def test_signed_good_claims(client,signing_key):
    verifier=SimpleNamespace(get_signing_key_from_jwt=lambda raw:SimpleNamespace(key=signing_key.public_key()))
    with patch('commerceos.auth.keys',return_value=verifier):assert verify_google(token(signing_key),settings(),'nonce')['sub']=='owner'

def test_invalid_signature(client,signing_key):
    other=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    verifier=SimpleNamespace(get_signing_key_from_jwt=lambda raw:SimpleNamespace(key=other.public_key()))
    with patch('commerceos.auth.keys',return_value=verifier),pytest.raises(jwt.InvalidSignatureError):verify_google(token(signing_key),settings(),'nonce')

import os,tempfile
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from commerceos.api import app
from commerceos.auth import database,SESSION,BROWSER

@pytest.fixture
def client():
 with tempfile.TemporaryDirectory() as temp:
  conf={'GOOGLE_CLIENT_ID':'test-client','GOOGLE_CLIENT_SECRET':'test-secret-not-real','GOOGLE_REDIRECT_URI':'https://owner.example/auth/google/callback','PUBLIC_ORIGIN':'https://owner.example','OWNER_GOOGLE_SUB':'owner','COMMERCEOS_DB':temp+'/test.db'}
  with patch.dict(os.environ,conf):
   yield TestClient(app,base_url='https://owner.example',follow_redirects=False)

def test_private_assets(client):
 assert client.get('/admin').status_code==303
 assert client.get('/assets/app.js').status_code==303
 assert client.get('/api/admin/state').status_code==401

def test_session_csrf(client):
 sid,csrf=database().issue_session('owner');client.cookies.set(SESSION,sid)
 assert client.get('/auth/me').json()['csrf_token']==csrf
 assert client.post('/api/admin/freeze',json={'frozen':True}).status_code==403
 headers={'Origin':'https://owner.example','X-CSRF-Token':csrf}
 assert client.post('/api/admin/freeze',json={'frozen':True},headers=headers).status_code==200
 assert client.post('/auth/logout',headers=headers).status_code==303
 assert client.get('/api/admin/state').status_code==401

def test_invalid_state(client):
 assert client.get('/auth/google/callback?state=bad&code=bad').status_code==400

def test_mocked_google_callback(client):
 s,b,n,v=database().issue_attempt();client.cookies.set(BROWSER,b)
 with patch('commerceos.auth.httpx.Client') as http,patch('commerceos.auth.verify_google',return_value={'sub':'owner'}):
  http.return_value.__enter__.return_value.post.return_value.json.return_value={'id_token':'mock'}
  r=client.get('/auth/google/callback',params={'state':s,'code':'mock-code'})
  assert r.status_code==303
  assert 'HttpOnly' in r.headers['set-cookie'] and 'Secure' in r.headers['set-cookie']
  assert client.get('/auth/google/callback',params={'state':s,'code':'mock-code'}).status_code==400

def test_unconfigured(client):
 with patch.dict(os.environ,{'OWNER_GOOGLE_SUB':''}):assert client.get('/auth/google/start').status_code==503

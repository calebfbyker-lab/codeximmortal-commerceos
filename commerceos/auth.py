import base64
import hashlib
import os
from functools import lru_cache
from urllib.parse import urlencode
import httpx
import jwt
from fastapi import APIRouter,Depends,Request
from fastapi.responses import RedirectResponse
from .auth_core import AuthDB,AuthError,validate_origin,validate_claims

router=APIRouter()
SESSION='__Host-commerceos-session'
BROWSER='__Host-commerceos-login'

def settings():
    keys=('GOOGLE_CLIENT_ID','GOOGLE_CLIENT_SECRET','GOOGLE_REDIRECT_URI','OWNER_GOOGLE_SUB','PUBLIC_ORIGIN')
    c={k:os.getenv(k,'') for k in keys}
    if not all(c.values()):raise AuthError(503,'Google owner login is not configured')
    c['PUBLIC_ORIGIN']=validate_origin(c['PUBLIC_ORIGIN'],c['GOOGLE_REDIRECT_URI'])
    return c

def database():return AuthDB(os.getenv('COMMERCEOS_DB','./commerceos.db'))

def set_cookie(response,name,value,age):
    response.set_cookie(name,value,max_age=age,secure=True,httponly=True,samesite='lax',path='/')

def clear_cookie(response,name):
    response.delete_cookie(name,path='/',secure=True,httponly=True,samesite='lax')

@lru_cache(maxsize=1)
def keys():return jwt.PyJWKClient('https://www.googleapis.com/oauth2/v3/certs',cache_keys=True)

def verify_google(raw,c,nonce):
    if not isinstance(raw,str) or len(raw)>20000:raise AuthError(401,'Invalid ID token')
    key=keys().get_signing_key_from_jwt(raw)
    claims=jwt.decode(raw,key.key,algorithms=['RS256'],audience=c['GOOGLE_CLIENT_ID'],issuer=['accounts.google.com','https://accounts.google.com'],options={'require':['exp','iat','iss','aud','sub','nonce']})
    validate_claims(claims,c['GOOGLE_CLIENT_ID'],c['OWNER_GOOGLE_SUB'],nonce)
    return claims

@router.get('/auth/google/start')
def start(request:Request):
    c=settings();db=database();db.limit('login-start-global',30,300)
    state,browser,nonce,verifier=db.issue_attempt(request.cookies.get(BROWSER))
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    params={'client_id':c['GOOGLE_CLIENT_ID'],'redirect_uri':c['GOOGLE_REDIRECT_URI'],'response_type':'code','scope':'openid email','state':state,'nonce':nonce,'code_challenge':challenge,'code_challenge_method':'S256','prompt':'select_account'}
    r=RedirectResponse('https://accounts.google.com/o/oauth2/v2/auth?'+urlencode(params),302)
    set_cookie(r,BROWSER,browser,300);db.event('login_started')
    return r

@router.get('/auth/google/callback')
def callback(request:Request):
    c=settings();db=database();db.limit('callback-global',60,300)
    try:
        attempt=db.consume_attempt(request.query_params.get('state',''),request.cookies.get(BROWSER,''))
        code=request.query_params.get('code','')
        if request.query_params.get('error') or not code or len(code)>4096:raise AuthError(400,'Login cancelled or invalid')
        with httpx.Client(timeout=15,follow_redirects=False) as client:
            response=client.post('https://oauth2.googleapis.com/token',data={'grant_type':'authorization_code','code':code,'client_id':c['GOOGLE_CLIENT_ID'],'client_secret':c['GOOGLE_CLIENT_SECRET'],'redirect_uri':c['GOOGLE_REDIRECT_URI'],'code_verifier':attempt['verifier']})
            response.raise_for_status();tokens=response.json()
            claims=verify_google(tokens['id_token'],c,attempt['nonce'])
            del tokens
        sid,_=db.issue_session(claims['sub'],request.cookies.get(SESSION))
        db.event('login_success',claims['sub'])
        r=RedirectResponse('/admin',303);set_cookie(r,SESSION,sid,3600);clear_cookie(r,BROWSER)
        return r
    except AuthError:
        db.event('login_denied');raise
    except Exception:
        db.event('login_verification_failed');raise AuthError(401,'Google verification failed')

def owner(request:Request):
    c=settings();db=database()
    try:
        row=db.session(request.cookies.get(SESSION,''),c['OWNER_GOOGLE_SUB'],request.method,request.headers.get('origin',''),c['PUBLIC_ORIGIN'],request.headers.get('x-csrf-token',''))
    except AuthError:
        db.event('admin_access_denied');raise
    request.state.owner_csrf=row['csrf'];request.state.owner_sid=request.cookies[SESSION]
    return c['OWNER_GOOGLE_SUB']

@router.get('/auth/me')
def me(request:Request,actor=Depends(owner)):
    return {'authenticated':True,'csrf_token':request.state.owner_csrf}

@router.post('/auth/logout')
def logout(request:Request,actor=Depends(owner)):
    db=database();db.revoke(request.state.owner_sid);db.event('logout',actor)
    r=RedirectResponse('/login',303);clear_cookie(r,SESSION);return r

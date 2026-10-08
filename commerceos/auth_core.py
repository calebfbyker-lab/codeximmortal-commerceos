import hashlib
import hmac
import secrets
import sqlite3
import time
from contextlib import contextmanager
from urllib.parse import urlsplit

class AuthError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message
        super().__init__(message)

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def validate_origin(origin, redirect):
    u = urlsplit(origin)
    if u.scheme != 'https' or not u.hostname or u.username or u.password or u.path not in ('','/') or u.query or u.fragment:
        raise AuthError(503, 'HTTPS owner origin required')
    origin = origin.rstrip('/')
    if redirect != origin + '/auth/google/callback':
        raise AuthError(503, 'Google redirect does not match owner origin')
    return origin

def validate_claims(claims, client_id, owner_sub, nonce, now=None):
    now = time.time() if now is None else now
    if claims.get('iss') not in ('accounts.google.com', 'https://accounts.google.com'):
        raise AuthError(401,'Invalid issuer')
    aud = claims.get('aud')
    audiences = aud if isinstance(aud,list) else [aud]
    if client_id not in audiences:
        raise AuthError(401,'Invalid audience')
    if (len(audiences)>1 and 'azp' not in claims) or ('azp' in claims and claims['azp'] != client_id):
        raise AuthError(401,'Invalid authorized party')
    for name in ('exp','iat'):
        if type(claims.get(name)) not in (int,float):
            raise AuthError(401,'Missing token time')
    if claims['exp'] <= now or claims['iat'] > now+30:
        raise AuthError(401,'Expired or future token')
    if not isinstance(claims.get('nonce'),str) or not hmac.compare_digest(claims['nonce'],nonce):
        raise AuthError(401,'Invalid nonce')
    if not isinstance(claims.get('sub'),str) or claims['sub'] != owner_sub:
        raise AuthError(403,'Owner only')
    return owner_sub

class AuthDB:
    def __init__(self,path,clock=time.time):
        self.path,self.clock=path,clock
        with self.connection() as c:
            for statement in (
                'CREATE TABLE IF NOT EXISTS auth_attempts(state_hash TEXT PRIMARY KEY,browser_hash TEXT NOT NULL,nonce TEXT NOT NULL,verifier TEXT NOT NULL,expires REAL NOT NULL)',
                'CREATE TABLE IF NOT EXISTS auth_sessions(id_hash TEXT PRIMARY KEY,subject TEXT NOT NULL,csrf TEXT NOT NULL,created REAL NOT NULL,expires REAL NOT NULL,last_seen REAL NOT NULL)',
                'CREATE TABLE IF NOT EXISTS auth_events(id INTEGER PRIMARY KEY,event TEXT NOT NULL,subject TEXT NOT NULL,created REAL NOT NULL)',
                'CREATE TABLE IF NOT EXISTS auth_limits(bucket TEXT PRIMARY KEY,count INTEGER NOT NULL,expires REAL NOT NULL)'
            ): c.execute(statement)

    @contextmanager
    def connection(self):
        c=sqlite3.connect(self.path,timeout=15)
        c.row_factory=sqlite3.Row
        try:
            c.execute('BEGIN IMMEDIATE')
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:c.close()

    def event(self,event,subject=''):
        with self.connection() as c:
            c.execute('INSERT INTO auth_events(event,subject,created) VALUES(?,?,?)',(event,subject,self.clock()))

    def limit(self,bucket,maximum,window):
        with self.connection() as c:
            now=self.clock()
            c.execute('DELETE FROM auth_limits WHERE expires<=?',(now,))
            r=c.execute('SELECT * FROM auth_limits WHERE bucket=?',(bucket,)).fetchone()
            if r and r['count']>=maximum:raise AuthError(429,'Too many authentication requests')
            if r:c.execute('UPDATE auth_limits SET count=count+1 WHERE bucket=?',(bucket,))
            else:c.execute('INSERT INTO auth_limits VALUES(?,?,?)',(bucket,1,now+window))

    def issue_attempt(self,old_browser=None):
        state,browser,nonce,verifier=(secrets.token_urlsafe(32) for _ in range(4))
        with self.connection() as c:
            c.execute('DELETE FROM auth_attempts WHERE expires<=?',(self.clock(),))
            if old_browser:c.execute('DELETE FROM auth_attempts WHERE browser_hash=?',(digest(old_browser),))
            c.execute('INSERT INTO auth_attempts VALUES(?,?,?,?,?)',(digest(state),digest(browser),nonce,verifier,self.clock()+300))
        return state,browser,nonce,verifier

    def consume_attempt(self,state,browser):
        if not state or not browser or len(state)>256 or len(browser)>256:raise AuthError(400,'Invalid login attempt')
        with self.connection() as c:
            row=c.execute('SELECT * FROM auth_attempts WHERE state_hash=?',(digest(state),)).fetchone()
            if not row or row['expires']<=self.clock() or not hmac.compare_digest(row['browser_hash'],digest(browser)):
                raise AuthError(400,'Invalid or expired login attempt')
            c.execute('DELETE FROM auth_attempts WHERE state_hash=?',(digest(state),))
            return dict(row)

    def issue_session(self,subject,old_sid=None):
        sid,csrf=secrets.token_urlsafe(32),secrets.token_urlsafe(32)
        with self.connection() as c:
            now=self.clock()
            c.execute('DELETE FROM auth_sessions WHERE expires<=?',(now,))
            if old_sid:c.execute('DELETE FROM auth_sessions WHERE id_hash=?',(digest(old_sid),))
            c.execute('INSERT INTO auth_sessions VALUES(?,?,?,?,?,?)',(digest(sid),subject,csrf,now,now+3600,now))
        return sid,csrf

    def session(self,sid,subject,method='GET',origin='',expected_origin='',csrf=''):
        if not sid or len(sid)>256:raise AuthError(401,'Login required')
        with self.connection() as c:
            r=c.execute('SELECT * FROM auth_sessions WHERE id_hash=?',(digest(sid),)).fetchone()
            now=self.clock()
            if not r or r['subject']!=subject or r['expires']<=now or now-r['last_seen']>=900:
                raise AuthError(401,'Session expired or revoked')
            if method not in ('GET','HEAD','OPTIONS'):
                if origin!=expected_origin or not hmac.compare_digest(csrf,r['csrf']):
                    raise AuthError(403,'CSRF validation failed')
            c.execute('UPDATE auth_sessions SET last_seen=? WHERE id_hash=?',(now,digest(sid)))
            return dict(r)

    def revoke(self,sid):
        with self.connection() as c:c.execute('DELETE FROM auth_sessions WHERE id_hash=?',(digest(sid),))

    def revoke_all(self):
        with self.connection() as c:
            c.execute('DELETE FROM auth_sessions');c.execute('DELETE FROM auth_attempts')

    def events(self,limit=50,offset=0):
        with self.connection() as c:
            return [dict(r) for r in c.execute('SELECT * FROM auth_events ORDER BY id DESC LIMIT ? OFFSET ?',(limit,offset))]

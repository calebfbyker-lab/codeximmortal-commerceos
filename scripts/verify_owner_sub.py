import os,getpass
import jwt
client=os.environ['GOOGLE_CLIENT_ID']
raw=getpass.getpass('Google ID token (never logged): ')
key=jwt.PyJWKClient('https://www.googleapis.com/oauth2/v3/certs').get_signing_key_from_jwt(raw)
claims=jwt.decode(raw,key.key,algorithms=['RS256'],audience=client,issuer=['accounts.google.com','https://accounts.google.com'],options={'require':['exp','iat','iss','aud','sub']})
if 'azp' in claims and claims['azp']!=client:raise ValueError('Invalid authorized party')
if isinstance(claims['aud'],list) and len(claims['aud'])>1 and 'azp' not in claims:raise ValueError('Missing authorized party')
print('Verified subject:',claims['sub'])

import os
from commerceos.auth_core import AuthDB
AuthDB(os.environ.get('COMMERCEOS_DB','./commerceos.db')).revoke_all()
print('All local owner sessions and pending login attempts revoked.')

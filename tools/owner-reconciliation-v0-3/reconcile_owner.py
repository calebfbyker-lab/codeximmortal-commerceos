#!/usr/bin/env python3
"""Local dry-run-first reconciliation. No fetch, commit, push or deployment."""
import argparse,hashlib,json,pathlib,subprocess
MAIN='8f33aa23170fcd30a6a75110a1e721768530249a'
OWNER='a1e6218e81bba27c53c0741b7646c872c9b29b93'
BASE=pathlib.Path(__file__).resolve().parent
PORT=['.env.owner.example','README_OWNER_PACKAGE.md','VALIDATION_OWNER.md','admin/app.js','admin/index.html','admin/style.css','admin/login.css','admin/login.html','commerceos/api.py','commerceos/auth.py','commerceos/auth_core.py','render-owner.yaml','scripts/revoke_owner_sessions.py','scripts/verify_owner_sub.py','tests_owner/test_auth_core.py','tests_owner_api/test_google_flow.py']
def git(root,*args):return subprocess.check_output(['git',*args],cwd=root)
def blob(root,rev,path):return git(root,'show',rev+':'+path)
def replace_once(text,old,new,label):
    if text.count(old)!=1:raise RuntimeError('Source anchor mismatch: '+label)
    return text.replace(old,new,1)
def prepare(root):
    if git(root,'status','--porcelain').strip():raise RuntimeError('Working tree must be clean, including untracked files')
    git(root,'cat-file','-e',MAIN+'^{commit}');git(root,'cat-file','-e',OWNER+'^{commit}')
    head=git(root,'rev-parse','HEAD').decode().strip()
    if head!=MAIN:
        git(root,'merge-base','--is-ancestor',MAIN,'HEAD')
        changed=git(root,'diff','--name-only',MAIN,'HEAD').decode().splitlines()
        if any(not p.startswith('tools/owner-reconciliation-v0-3/') for p in changed):
            raise RuntimeError('HEAD differs from pinned main outside the staged package')
    for name in ('commerceos/api.py','commerceos/auth.py','commerceos/store.py','commerceos/policy.py'):
        if (root/name).read_bytes()!=blob(root,MAIN,name):raise RuntimeError('Baseline source mismatch: '+name)
    changes={p:blob(root,OWNER,p) for p in PORT}
    auth=changes['commerceos/auth.py'].decode()
    auth=replace_once(auth,'from fastapi.responses import RedirectResponse','from fastapi.responses import RedirectResponse, Response','auth import')
    auth=replace_once(auth,"r=RedirectResponse('/login',303);clear_cookie(r,SESSION);return r","r=Response(status_code=204);clear_cookie(r,SESSION);return r",'logout')
    changes['commerceos/auth.py']=auth.encode()
    api=changes['commerceos/api.py'].decode()
    start=api.index("@app.middleware('http')");end=api.index('def store():',start)
    api=api[:start]+"from .owner_security import OwnerSecurityMiddleware\napp.add_middleware(OwnerSecurityMiddleware,max_bytes=32768)\n\n"+api[end:]
    old="    with db.tx() as c:\n        rows=[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT ? OFFSET ?',(limit,offset))]\n    return rows"
    api=replace_once(api,old,"    return db.records_page('audit',limit=limit,offset=offset)",'audit pagination')
    old="    with db.tx() as c:rows=[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT ? OFFSET ?',(limit,offset))]"
    api=replace_once(api,old,"    rows=db.records_page('audit',limit=limit,offset=offset)",'CSV pagination')
    changes['commerceos/api.py']=api.encode()
    store=blob(root,MAIN,'commerceos/store.py').decode()
    store+='\n    def records_page(self,table,*,limit=50,offset=0):\n        if table not in {"audit","proposals"}:raise ValueError("invalid table")\n        if type(limit) is not int or not 1<=limit<=1000 or type(offset) is not int or offset<0:raise ValueError("invalid pagination")\n        with self.tx() as c:\n            return [dict(r) for r in c.execute(f"SELECT * FROM {table} ORDER BY id DESC LIMIT ? OFFSET ?",(limit,offset))]\n'
    changes['commerceos/store.py']=store.encode()
    changes['admin/app.js']=replace_once(changes['admin/app.js'].decode(),"if(!r.ok)throw Error('Logout failed');reset();location.assign('/login');","if(r.status!==204)throw Error('Logout failed');reset();location.assign('/login');",'frontend logout').encode()
    changes['tests_owner_api/test_google_flow.py']=replace_once(changes['tests_owner_api/test_google_flow.py'].decode(),"assert client.post('/auth/logout',headers=headers).status_code==303","assert client.post('/auth/logout',headers=headers).status_code==204",'logout test').encode()
    changes['requirements-owner.txt']=b'-r requirements.txt\njsonschema==4.23.0\n'
    for path in (BASE/'overlay').rglob('*'):
        if path.is_file():changes[path.relative_to(BASE/'overlay').as_posix()]=path.read_bytes()
    for name,data in changes.items():
        if name.endswith('.py'):compile(data,name,'exec')
    changes['docs/owner-reconciliation/RECONCILIATION.md']=(BASE/'RECONCILIATION.md').read_bytes()
    changes['README.md']=b'> Owner-session overlay: see docs/owner-reconciliation/RECONCILIATION.md. Historical bearer instructions below are superseded for this overlay. Prototype; live execution disabled.\n\n'+blob(root,MAIN,'README.md')
    changes['docs/owner-reconciliation/PATCH_MANIFEST.json']=json.dumps({'main':MAIN,'owner':OWNER,'prepared_head':head,'sha256':{p:hashlib.sha256(v).hexdigest() for p,v in changes.items()}},indent=2).encode()
    return changes

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--repo',required=True,type=pathlib.Path);parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    root=args.repo.resolve();changes=prepare(root)
    if not args.apply:
        print(json.dumps({'dry_run':True,'files':sorted(changes)},indent=2));return
    for name,data in changes.items():
        path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    print('Applied local overlay. No commit, push, merge or deployment. Run the combined test runner before review.')
if __name__=='__main__':main()

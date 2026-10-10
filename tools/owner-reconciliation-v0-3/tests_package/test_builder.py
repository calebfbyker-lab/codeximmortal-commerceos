import hashlib,importlib.util,json,pathlib,tempfile,unittest
from unittest.mock import patch
BASE=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('reconciliation_builder',BASE/'reconcile_owner.py')
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
API="""@app.middleware('http')
async def security(request,call_next):pass

def store():return None

def audit(limit,offset,db):
    with db.tx() as c:
        rows=[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT ? OFFSET ?',(limit,offset))]
    return rows

def export(limit,offset,db):
    with db.tx() as c:rows=[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT ? OFFSET ?',(limit,offset))]
    return rows
"""
AUTH="""from fastapi.responses import RedirectResponse

def logout():
    r=RedirectResponse('/login',303);clear_cookie(r,SESSION);return r
"""
class BuilderTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name)
        self.baseline={'commerceos/api.py':b'# main API','commerceos/auth.py':b'# main auth','commerceos/store.py':b'class Store:\n    pass\n','commerceos/policy.py':b'# policy','README.md':b'# main README'}
        for name,data in self.baseline.items():
            path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        self.owner={name:b'' for name in builder.PORT}
        self.owner.update({'commerceos/api.py':API.encode(),'commerceos/auth.py':AUTH.encode(),'admin/app.js':b"if(!r.ok)throw Error('Logout failed');reset();location.assign('/login');",'tests_owner_api/test_google_flow.py':b"assert client.post('/auth/logout',headers=headers).status_code==303"})
        self.head=builder.MAIN;self.dirty=b'';self.changed=b''
    def tearDown(self):self.tmp.cleanup()
    def git(self,root,*args):
        if args==('status','--porcelain'):return self.dirty
        if args==('rev-parse','HEAD'):return self.head.encode()
        if args[0]=='cat-file' or args[0]=='merge-base':return b''
        if args[0]=='diff':return self.changed
        raise AssertionError(args)
    def blob(self,root,rev,path):return self.owner[path] if rev==builder.OWNER else self.baseline[path]
    def prepare(self):
        with patch.object(builder,'git',side_effect=self.git),patch.object(builder,'blob',side_effect=self.blob):return builder.prepare(self.root)
    def test_preserves_product_contracts(self):self.assertFalse(any(p.startswith(('products/','contracts/','agent-store/')) for p in self.prepare()))
    def test_logout(self):self.assertIn(b'Response(status_code=204)',self.prepare()['commerceos/auth.py'])
    def test_middleware_and_pagination(self):
        files=self.prepare();self.assertIn(b'def records_page',files['commerceos/store.py']);self.assertNotIn(b'with db.tx()',files['commerceos/api.py'])
    def test_manifest(self):
        files=self.prepare();manifest=json.loads(files['docs/owner-reconciliation/PATCH_MANIFEST.json'])
        for p,digest in manifest['sha256'].items():self.assertEqual(hashlib.sha256(files[p]).hexdigest(),digest)
    def test_dirty_refused(self):
        self.dirty=b' M README.md'
        with self.assertRaises(RuntimeError):self.prepare()
    def test_package_only_descendant(self):
        self.head='package-commit';self.changed=b'tools/owner-reconciliation-v0-3/RECONCILIATION.md\n'
        self.assertIn('commerceos/auth.py',self.prepare())
    def test_other_changes_refused(self):
        self.head='other-commit';self.changed=b'products/changed.py\n'
        with self.assertRaises(RuntimeError):self.prepare()
    def test_source_drift_refused(self):
        (self.root/'commerceos/api.py').write_bytes(b'changed')
        with self.assertRaises(RuntimeError):self.prepare()
if __name__=='__main__':unittest.main()

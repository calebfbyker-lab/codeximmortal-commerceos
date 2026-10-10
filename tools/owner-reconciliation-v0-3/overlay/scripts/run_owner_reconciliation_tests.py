#!/usr/bin/env python3
import datetime,json,pathlib,platform,subprocess,sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
commands=[
 [sys.executable,'-m','unittest','discover','-s','tests','-v'],
 [sys.executable,'-m','unittest','discover','-s','tests/contracts','-v'],
 [sys.executable,'-m','unittest','discover','-s','tests_owner','-v'],
 [sys.executable,'-m','pytest','tests_api','tests_owner_api','-q'],
 [sys.executable,'-m','pytest','products/vendor_comparison/v0_1/test_extractor.py','-q'],
 [sys.executable,'-m','compileall','-q','commerceos'],
]
required=['tests/test_core.py','tests/contracts/test_adapted_contracts.py','tests_owner/test_auth_core.py','tests_owner/test_security_reconciled.py','tests_owner_api/test_google_flow.py','products/vendor_comparison/v0_1/test_extractor.py']
missing=[p for p in required if not (ROOT/p).is_file()]
if missing:raise SystemExit('Required suites missing: '+', '.join(missing))
results=[]
for command in commands:
    r=subprocess.run(command,cwd=ROOT,capture_output=True,text=True)
    results.append({'command':command,'exit_code':r.returncode,'stdout':r.stdout,'stderr':r.stderr})
    sys.stdout.write(r.stdout);sys.stderr.write(r.stderr)
commit=subprocess.run(['git','rev-parse','HEAD'],cwd=ROOT,capture_output=True,text=True)
status=subprocess.run(['git','status','--porcelain'],cwd=ROOT,capture_output=True,text=True)
report={'time_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'python':platform.python_version(),'base_commit':commit.stdout.strip(),'working_tree_status':status.stdout,'results':results,'production_ready':False,'limits':['No deployed/browser/real Google sign-in or restore verification.','Uncommitted changes are not identified solely by HEAD.']}
path=ROOT/'docs/owner-reconciliation/COMBINED_RESULTS.json';path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(report,indent=2))
raise SystemExit(0 if all(r['exit_code']==0 for r in results) else 1)
